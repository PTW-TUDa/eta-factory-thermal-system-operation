within ETAFactoryThemalSupplySystems.Systems.HNHT_HNLT;
model HeatPump1System
  extends ThermalSystemsControlLib.BaseClasses.AutomationBaseClasses.SystemContinuous(systemFlowControl(nComponents=3));
  extends ThermalSystemsControlLib.BaseClasses.FluidBaseClasses.FluidFourPort_CounterFlow;
  extends ThermalSystemsControlLib.BaseClasses.Icons.CompressionChiller_Icon;
  ThermalSystemsControlLib.Components.Pumps.Pump PU_int(redeclare package Medium = Medium1,
                                                        pumpType=3) annotation (Placement(transformation(extent={{140,-40},{160,-20}})));
  ThermalSystemsControlLib.Components.HeatMeter.HeatMeter WMZ342(redeclare package Medium = Medium1)
                                                                 annotation (Placement(transformation(extent={{140,-80},{160,-60}})));
  ThermalSystemsControlLib.Components.Valves.ThreeWayValve RV342(
    redeclare package Medium = Medium1,                          k=5, redeclare ETAFactoryThemalSupplySystems.Records.SV deviceData) annotation (Placement(transformation(extent={{140,80},{160,60}})));
  Modelica.Blocks.Sources.RealExpression realExpression1(y=50) annotation (Placement(transformation(extent={{26,24},{34,34}})));
  Modelica.Blocks.Sources.IntegerExpression integerExpression1(y=1) annotation (Placement(transformation(extent={{20,80},{28,90}})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe2(
    redeclare package Medium = Medium1,
    length=1,
    diameter=0.015,
    n_Bending=0) annotation (Placement(transformation(
        extent={{-10,10},{10,-10}},
        rotation=180,
        origin={190,0})));
  Modelica.Fluid.Sensors.Temperature temperature2(redeclare package Medium = Medium2)
                                                                                     annotation (Placement(transformation(extent={{158,100},{178,120}})));
  ThermalSystemsControlLib.Components.CompressionChiller.CompressionChiller HeatPump(
    redeclare package Medium = Medium1,
    redeclare package Medium1 = Medium2,
    k=0.1,
    redeclare ETAFactoryThemalSupplySystems.Records.HP1 deviceData) annotation (Placement(transformation(extent={{120,10},{140,-10}})));
  ThermalSystemsControlLib.Components.Valves.ThreeWayValve RV242(
    redeclare package Medium = Medium1,                          k=0.1, redeclare ETAFactoryThemalSupplySystems.Records.SV deviceData) annotation (Placement(transformation(
        extent={{-10,10},{10,-10}},
        rotation=0,
        origin={50,80})));
  Modelica.Fluid.Sensors.Temperature temperature1(redeclare package Medium = Medium1)
                                                                                     annotation (Placement(transformation(extent={{60,22},{80,42}})));
  ThermalSystemsControlLib.Components.Pumps.Pump PU242(redeclare package Medium = Medium1,
                                                       pumpType=2) annotation (Placement(transformation(extent={{40,40},{60,20}})));
  Modelica.Blocks.Sources.RealExpression realExpression3(y=100)
                                                               annotation (Placement(transformation(extent={{126,-34},{134,-24}})));
  Modelica.Blocks.Sources.RealExpression realExpression5(y=100)
                                                               annotation (Placement(transformation(extent={{124,64},{132,74}})));
  Modelica.Blocks.Sources.RealExpression realExpression6(y=293.15)
                                                               annotation (Placement(transformation(extent={{20,74},{28,84}})));
  Modelica.Blocks.Sources.IntegerExpression integerExpression2(y=0) annotation (Placement(transformation(extent={{126,-40},{134,-30}})));
  Modelica.Blocks.Sources.IntegerExpression integerExpression5(y=0) annotation (Placement(transformation(extent={{26,30},{34,40}})));
  Modelica.Blocks.Sources.IntegerExpression integerExpression6(y=0) annotation (Placement(transformation(extent={{124,70},{132,80}})));
  Modelica.Blocks.Sources.IntegerExpression integerExpression7(y=2) annotation (Placement(transformation(extent={{108,0},{116,10}})));
  Modelica.Blocks.Interfaces.RealOutput P_el "Output signal connector" annotation (Placement(transformation(extent={{100,30},{120,50}})));
  Modelica.Blocks.Math.Gain gain(k=1/1000) annotation (Placement(transformation(
        extent={{-2,-2},{2,2}},
        rotation=90,
        origin={140,26})));
  Modelica.Thermal.HeatTransfer.Celsius.FromKelvin fromKelvin annotation (Placement(transformation(extent={{174,128},{154,148}})));
  Modelica.Thermal.HeatTransfer.Celsius.FromKelvin fromKelvin1
                                                              annotation (Placement(transformation(extent={{10,-10},{-10,10}},
        rotation=270,
        origin={84,84})));
equation
  connect(RV342.port_a1, pipe2.port_b) annotation (Line(points={{160,70},{176,70},{176,10},{180,10}},
                                                                                             color={0,127,255}));
  connect(PU_int.port_b, HeatPump.port_a1) annotation (Line(points={{160,-20},{160,-4},{140.2,-4}}, color={0,127,255}));
  connect(pipe2.port_a, PU_int.port_a) annotation (Line(points={{180,-10},{168,-10},{168,-40},{160,-40}},
                                                                                                color={0,127,255}));
  connect(WMZ342.port_a, port_a2) annotation (Line(points={{160,-80},{160,-100},{100,-100}}, color={0,127,255}));
  connect(WMZ342.port_b, PU_int.port_a) annotation (Line(points={{160,-60},{160,-40}}, color={0,127,255}));
  connect(RV342.port_a, port_b2) annotation (Line(points={{160,80},{160,100},{100,100}}, color={0,127,255}));
  connect(temperature2.port, port_b2) annotation (Line(points={{168,100},{100,100}},                   color={0,127,255}));
  connect(temperature2.T,WMZ342. fFeedTemperature) annotation (Line(points={{175,110},{206,110},{206,-70},{162,-70}},
                                                                                                                    color={0,0,127}));
  connect(PU_int.fTemperatureExternal,RV342. fTemperatureExternal) annotation (Line(points={{145,-42},{145,82}}, color={0,0,127}));
  connect(WMZ342.fHeatFlowRate, PU_int.fThermalPowerExternal) annotation (Line(points={{139,-70},{132,-70},{132,-52},{155,-52},{155,-42}},
                                                                                                                       color={0,0,127}));
  connect(RV342.fThermalPowerExternal, PU_int.fThermalPowerExternal) annotation (Line(points={{155.2,82},{155,82},{155,-42}}, color={0,0,127}));
  connect(temperature2.port,RV342. port_a) annotation (Line(points={{168,100},{160,100},{160,80}},
                                                                                        color={0,127,255}));
  connect(HeatPump.fSetPointAutomatic, selectSetPoint.fSetPoint) annotation (Line(points={{118,-1},{4,-1},{4,30},{-59,30}}, color={0,0,127}));
  connect(PU242.fTemperatureExternal, WMZ342.fHeatFlowRate) annotation (Line(points={{45,42},{50,42},{50,-70},{139,-70}}, color={0,0,127}));
  connect(PU242.fThermalPowerExternal, WMZ342.fHeatFlowRate) annotation (Line(points={{55,42},{50,42},{50,-70},{139,-70}}, color={0,0,127}));
  connect(PU242.fSetPointAutomatic, realExpression1.y) annotation (Line(points={{38,29},{34.4,29}}, color={0,0,127}));
  connect(PU_int.fSetPointAutomatic, realExpression3.y) annotation (Line(points={{138,-29},{134.4,-29}}, color={0,0,127}));
  connect(RV342.fSetPointAutomatic, realExpression5.y) annotation (Line(points={{138,69},{132.4,69}}, color={0,0,127}));
  connect(PU_int.nControlModeAutomatic, integerExpression2.y) annotation (Line(points={{138,-35},{134.4,-35}}, color={255,127,0}));
  connect(PU242.nControlModeAutomatic, integerExpression5.y) annotation (Line(points={{38,35},{34.4,35}}, color={255,127,0}));
  connect(RV342.nControlModeAutomatic, integerExpression6.y) annotation (Line(points={{138,75},{132.4,75}}, color={255,127,0}));
  connect(HeatPump.nControlModeAutomatic, integerExpression7.y) annotation (Line(points={{118,5},{116.4,5}}, color={255,127,0}));
  connect(RV242.port_a, port_a1) annotation (Line(points={{60,90},{60,100}}, color={0,127,255}));
  connect(RV242.port_b, PU242.port_a) annotation (Line(points={{60,70},{60,40}}, color={0,127,255}));
  connect(realExpression6.y, RV242.fSetPointAutomatic) annotation (Line(points={{28.4,79},{38,79}}, color={0,0,127}));
  connect(integerExpression1.y, RV242.nControlModeAutomatic) annotation (Line(points={{28.4,85},{38,85}}, color={255,127,0}));
  connect(port_b1, HeatPump.port_b) annotation (Line(points={{60,-100},{80,-100},{80,-20},{140,-20},{140,-10}}, color={0,127,255}));
  connect(bAlgorithmPermission, RV242.bAlgorithmPermission) annotation (Line(points={{-120,50},{12,50},{12,75},{38,75}}, color={255,0,255}));
  connect(PU242.bAlgorithmPermission, RV242.bAlgorithmPermission) annotation (Line(points={{38,25},{12,25},{12,75},{38,75}}, color={255,0,255}));
  connect(RV342.bAlgorithmPermission, RV242.bAlgorithmPermission) annotation (Line(points={{138,65},{76,65},{76,64},{12,64},{12,75},{38,75}}, color={255,0,255}));
  connect(HeatPump.bAlgorithmPermission, RV242.bAlgorithmPermission) annotation (Line(points={{118,-5},{12,-5},{12,75},{38,75}}, color={255,0,255}));
  connect(PU_int.bAlgorithmPermission, RV242.bAlgorithmPermission) annotation (Line(points={{138,-25},{12,-25},{12,75},{38,75}}, color={255,0,255}));
  connect(temperature1.port, HeatPump.port_a) annotation (Line(points={{70,22},{70,10},{140,10}},   color={0,127,255}));
  connect(RV242.bSetStatusOnAutomatic, systemFlowControl.bSetStatusOn_Components[1]) annotation (Line(points={{38,71},{28,71},{28,70},{-19,70}}, color={255,0,255}));
  connect(RV242.bSetStatusOnAutomatic, RV342.bSetStatusOnAutomatic) annotation (Line(points={{38,71},{28,71},{28,61},{138,61}}, color={255,0,255}));
  connect(RV242.bStatusOn, systemFlowControl.bStatusOn_Components[1]) annotation (Line(points={{45,69},{45,120},{-30,120},{-30,81}}, color={255,0,255}));
  connect(PU242.bSetStatusOnAutomatic, systemFlowControl.bSetStatusOn_Components[2]) annotation (Line(points={{38,21},{34,21},{34,22},{28,22},{28,70},{-19,70}}, color={255,0,255}));
  connect(PU_int.bSetStatusOnAutomatic, systemFlowControl.bSetStatusOn_Components[2]) annotation (Line(points={{138,-21},{28,-21},{28,70},{-19,70}}, color={255,0,255}));
  connect(PU242.bStatusOn, systemFlowControl.bStatusOn_Components[2]) annotation (Line(points={{45,19},{45,70},{46,70},{46,120},{-30,120},{-30,81}}, color={255,0,255}));
  connect(HeatPump.bSetStatusOnAutomatic, systemFlowControl.bSetStatusOn_Components[3]) annotation (Line(points={{118,-9},{22,-9},{22,70},{-19,70}}, color={255,0,255}));
  connect(HeatPump.bStatusOn, systemFlowControl.bStatusOn_Components[3]) annotation (Line(points={{125,-11},{125,66},{126,66},{126,144},{-30,144},{-30,81}},
                                                                                                                                           color={255,0,255}));
  connect(HeatPump.bStatusOn, bStatusOn) annotation (Line(points={{125,-11},{125,66},{126,66},{126,144},{-70,144},{-70,100},{-50,100},{-50,110}},
                                                                                                                                color={255,0,255}));
  connect(HeatPump.port_b1, RV342.port_b) annotation (Line(points={{140,4},{160,4},{160,60}}, color={0,127,255}));
  connect(port_b1, RV242.port_a1) annotation (Line(points={{60,-100},{80,-100},{80,80},{60,80}}, color={0,127,255}));
  connect(PU242.port_b, HeatPump.port_a) annotation (Line(points={{60,20},{60,10},{140,10}}, color={0,127,255}));
  connect(HeatPump.P_el, gain.u) annotation (Line(points={{141,0},{140,0},{140,23.6}}, color={0,0,127}));
  connect(gain.y, P_el) annotation (Line(points={{140,28.2},{140,40},{110,40}}, color={0,0,127}));
  connect(RV342.fTemperatureExternal, fromKelvin.Celsius) annotation (Line(points={{145,82},{145,138},{153,138}}, color={0,0,127}));
  connect(fromKelvin.Kelvin, temperature2.T) annotation (Line(points={{176,138},{184,138},{184,110},{175,110}}, color={0,0,127}));
  connect(fromKelvin.Celsius, selectSetPoint.fOperatingPoint) annotation (Line(points={{153,138},{-70,138},{-70,18}}, color={0,0,127}));
  connect(temperature1.T, fromKelvin1.Kelvin) annotation (Line(points={{77,32},{84,32},{84,72}}, color={0,0,127}));
  connect(fromKelvin1.Celsius, RV242.fTemperatureExternal) annotation (Line(points={{84,95},{84,98},{45,98},{45,92}}, color={0,0,127}));
  connect(RV242.fThermalPowerExternal, fromKelvin1.Celsius) annotation (Line(points={{55.2,92},{56,92},{56,95},{84,95}}, color={0,0,127}));
  annotation (Icon(coordinateSystem(preserveAspectRatio=false), graphics={
        Ellipse(
          extent={{88,-60},{116,-88}},
          lineColor={0,0,0},
          fillColor={215,215,215},
          fillPattern=FillPattern.Solid),
        Polygon(
          points={{103.29,-62.3227},{88.71,-72.9382},{96,-76.1233},{91.139,-85.677},{100.861,-76.1233},{93.57,-70.8153},{103.29,-62.3227}},
          lineColor={28,108,200},
          pattern=LinePattern.None,
          fillColor={255,0,0},
          fillPattern=FillPattern.Solid,
          smooth=Smooth.Bezier),
        Polygon(
          points={{113.29,-62.3227},{98.71,-72.9382},{106,-76.1233},{101.139,-85.677},{110.861,-76.1233},{103.57,-70.8153},{113.29,-62.3227}},
          lineColor={28,108,200},
          pattern=LinePattern.None,
          fillColor={255,0,0},
          fillPattern=FillPattern.Solid,
          smooth=Smooth.Bezier),
        Polygon(
          points={{5,-30},{-3,-30},{7,-12},{19,-30},{11,-30},{5,-30}},
          lineColor={0,0,0},
          lineThickness=1,
          fillColor={0,0,0},
          fillPattern=FillPattern.Solid,
          origin={94,-27},
          rotation=360),
        Polygon(
          points={{5,-30},{-3,-30},{7,-12},{19,-30},{11,-30},{5,-30}},
          lineColor={0,0,0},
          lineThickness=1,
          fillColor={0,0,0},
          fillPattern=FillPattern.Solid,
          origin={68,27},
          rotation=180),
        Ellipse(
          extent={{46,88},{74,60}},
          lineColor={0,0,0},
          fillColor={215,215,215},
          fillPattern=FillPattern.Solid),
        Polygon(
          points={{67.29,85.677},{52.71,75.062},{60,71.877},{55.139,62.323},{64.861,71.877},{57.57,77.185},{67.29,85.677}},
          lineColor={28,108,200},
          pattern=LinePattern.None,
          fillColor={28,108,200},
          fillPattern=FillPattern.Solid,
          smooth=Smooth.Bezier)}),                               Diagram(coordinateSystem(preserveAspectRatio=false)));
end HeatPump1System;
