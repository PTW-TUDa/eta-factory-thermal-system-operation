within ETAFactoryThemalSupplySystems.Systems.HNHT_HNLT;
model HeatExchanger1System
  extends ThermalSystemsControlLib.BaseClasses.AutomationBaseClasses.SystemContinuous(systemFlowControl(nComponents=2));
  extends ThermalSystemsControlLib.BaseClasses.FluidBaseClasses.FluidFourPort_CounterFlow;
  extends ThermalSystemsControlLib.BaseClasses.Icons.HeatExchanger_Icon;
  ThermalSystemsControlLib.Components.Pumps.Pump PU215(k=0.265) annotation (Placement(transformation(extent={{80,-40},{100,-20}})));
  ThermalSystemsControlLib.Components.Pumps.Pump PU315 annotation (Placement(transformation(extent={{40,40},{60,20}})));
  ThermalSystemsControlLib.Components.HeatExchanger.PhysicalModels.HeatExchanger HeatExchanger1(
    redeclare replaceable package Medium1 = Medium1,
    redeclare package Medium2 = Medium2,
    redeclare ETAFactoryThemalSupplySystems.Records.HEX1 deviceData) annotation (Placement(transformation(
        extent={{-10,10},{10,-10}},
        rotation=270,
        origin={70,0})));
  ThermalSystemsControlLib.Components.HeatMeter.HeatMeter WMZ215 annotation (Placement(transformation(extent={{80,-80},{100,-60}})));
  ThermalSystemsControlLib.Components.Valves.ThreeWayValve RV315(
    k=0.1,
    yMin=0.5,
    redeclare ETAFactoryThemalSupplySystems.Records.SV deviceData) annotation (Placement(transformation(extent={{40,80},{60,60}})));
  ThermalSystemsControlLib.Components.Valves.TwoWayValve SV215(redeclare ETAFactoryThemalSupplySystems.Records.RV deviceData) annotation (Placement(transformation(extent={{80,20},{100,40}})));
  Modelica.Fluid.Sensors.Temperature temperature1(redeclare package Medium = Medium2)
                                                                                     annotation (Placement(transformation(extent={{134,52},{114,72}})));
  Modelica.Blocks.Sources.IntegerExpression integerExpression2(y=0) annotation (Placement(transformation(extent={{66,20},{74,30}})));
  Modelica.Blocks.Sources.RealExpression realExpression1(y=100)
                                                               annotation (Placement(transformation(extent={{64,-34},{72,-24}})));
  Modelica.Blocks.Sources.IntegerExpression integerExpression1(y=1) annotation (Placement(transformation(extent={{26,70},{34,80}})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe2(
    length=1,
    diameter=0.015,
    n_Bending=0) annotation (Placement(transformation(
        extent={{-10,10},{10,-10}},
        rotation=180,
        origin={50,-30})));
  Modelica.Blocks.Sources.RealExpression realExpression2(y=100)
                                                               annotation (Placement(transformation(extent={{66,28},{74,36}})));
  Modelica.Blocks.Sources.RealExpression realExpression3(y=100)
                                                               annotation (Placement(transformation(extent={{26,24},{34,34}})));
  Modelica.Blocks.Sources.IntegerExpression integerExpression3(y=0) annotation (Placement(transformation(extent={{26,30},{34,40}})));
  Modelica.Blocks.Sources.IntegerExpression integerExpression4(y=0) annotation (Placement(transformation(extent={{64,-40},{72,-30}})));
  Modelica.Fluid.Sensors.Temperature temperature2(redeclare package Medium = Medium2)
                                                                                     annotation (Placement(transformation(extent={{60,-80},{40,-60}})));
  Modelica.Thermal.HeatTransfer.Celsius.FromKelvin fromKelvin annotation (Placement(transformation(extent={{88,104},{68,124}})));
  Modelica.Thermal.HeatTransfer.Celsius.FromKelvin fromKelvin1
                                                              annotation (Placement(transformation(extent={{36,-80},{16,-60}})));
equation
  connect(WMZ215.port_a, port_a2) annotation (Line(points={{100,-80},{100,-100}}, color={0,127,255}));
  connect(PU215.port_a, WMZ215.port_b) annotation (Line(points={{100,-40},{100,-60}}, color={0,127,255}));
  connect(temperature1.port, port_b2) annotation (Line(points={{124,52},{124,48},{100,48},{100,100}},
                                                                                            color={0,127,255}));
  connect(WMZ215.fHeatFlowRate, PU215.fThermalPowerExternal) annotation (Line(points={{79,-70},{74,-70},{74,-50},{95,-50},{95,-42}},
                                                                                                                   color={0,0,127}));
  connect(HeatExchanger1.port_a2, PU215.port_b) annotation (Line(points={{74,-10},{100,-10},{100,-20}}, color={0,127,255}));
  connect(HeatExchanger1.port_a1, PU315.port_b) annotation (Line(points={{66,10},{60,10},{60,20}}, color={0,127,255}));
  connect(RV315.port_a, port_a1) annotation (Line(points={{60,80},{60,100}}, color={0,127,255}));
  connect(pipe2.port_a, HeatExchanger1.port_b1) annotation (Line(points={{40,-40},{50,-40},{50,-10},{66,-10}}, color={0,127,255}));
  connect(pipe2.port_b,RV315. port_a1) annotation (Line(points={{40,-20},{40,70},{60,70}}, color={0,127,255}));
  connect(HeatExchanger1.port_b2,SV215. port_a) annotation (Line(points={{74,10},{80,10},{80,20},{100,20}}, color={0,127,255}));
  connect(SV215.port_b, port_b2) annotation (Line(points={{100,40},{100,100}}, color={0,127,255}));
  connect(port_b1, HeatExchanger1.port_b1) annotation (Line(points={{60,-100},{60,-10},{66,-10}}, color={0,127,255}));
  connect(RV315.port_b, PU315.port_a) annotation (Line(points={{60,60},{60,40}}, color={0,127,255}));
  connect(bAlgorithmPermission,RV315. bAlgorithmPermission) annotation (Line(points={{-120,50},{20,50},{20,65},{38,65}}, color={255,0,255}));
  connect(PU315.bAlgorithmPermission,RV315. bAlgorithmPermission) annotation (Line(points={{38,25},{20,25},{20,65},{38,65}}, color={255,0,255}));
  connect(SV215.bAlgorithmPermission,RV315. bAlgorithmPermission) annotation (Line(points={{78,35},{66,35},{66,50},{20,50},{20,65},{38,65}}, color={255,0,255}));
  connect(PU215.bAlgorithmPermission,RV315. bAlgorithmPermission) annotation (Line(points={{78,-25},{66,-25},{66,50},{20,50},{20,65},{38,65}}, color={255,0,255}));
  connect(systemFlowControl.bSetStatusOn_Components[1],RV315. bSetStatusOnAutomatic) annotation (Line(points={{-19,70},{10,70},{10,60},{36,60},{36,61},{38,61}}, color={255,0,255}));
  connect(PU315.bSetStatusOnAutomatic, systemFlowControl.bSetStatusOn_Components[2]) annotation (Line(points={{38,21},{38,20},{10,20},{10,70},{-19,70}}, color={255,0,255}));
  connect(SV215.bSetStatusOnAutomatic, systemFlowControl.bSetStatusOn_Components[1]) annotation (Line(points={{78,39},{10,39},{10,70},{-19,70}}, color={255,0,255}));
  connect(PU215.bSetStatusOnAutomatic, systemFlowControl.bSetStatusOn_Components[2]) annotation (Line(points={{78,-21},{10,-21},{10,70},{-19,70}}, color={255,0,255}));
  connect(RV315.bStatusOn, systemFlowControl.bStatusOn_Components[1]) annotation (Line(points={{45,59},{45,81},{-30,81}}, color={255,0,255}));
  connect(PU315.bStatusOn, systemFlowControl.bStatusOn_Components[2]) annotation (Line(points={{45,19},{45,81},{-30,81}}, color={255,0,255}));
  connect(PU315.bStatusOn, bStatusOn) annotation (Line(points={{45,19},{45,100},{-50,100},{-50,110}}, color={255,0,255}));
  connect(WMZ215.fFeedTemperature, temperature1.T) annotation (Line(points={{102,-70},{116,-70},{116,-52},{140,-52},{140,76},{110,76},{110,62},{117,62}},
                                                                                                                   color={0,0,127}));
  connect(WMZ215.fHeatFlowRate,SV215. fThermalPowerExternal) annotation (Line(points={{79,-70},{74,-70},{74,-12},{106,-12},{106,4},{95,4},{95,18}},
                                                                                                                  color={0,0,127}));
  connect(PU315.fThermalPowerExternal,SV215. fThermalPowerExternal) annotation (Line(points={{55,42},{55,48},{95,48},{95,18}}, color={0,0,127}));
  connect(RV315.fThermalPowerExternal, PU215.fThermalPowerExternal) annotation (Line(points={{55.2,82},{56,82},{56,88},{95,88},{95,-42}}, color={0,0,127}));
  connect(integerExpression2.y,SV215. nControlModeAutomatic) annotation (Line(points={{74.4,25},{78,25}}, color={255,127,0}));
  connect(SV215.fSetPointAutomatic, realExpression2.y) annotation (Line(points={{78,31},{76,31},{76,32},{74.4,32}}, color={0,0,127}));
  connect(realExpression1.y, PU215.fSetPointAutomatic) annotation (Line(points={{72.4,-29},{75.2,-29},{75.2,-29},{78,-29}}, color={0,0,127}));
  connect(PU315.fSetPointAutomatic, realExpression3.y) annotation (Line(points={{38,29},{34.4,29}}, color={0,0,127}));
  connect(RV315.fSetPointAutomatic, selectSetPoint.fSetPoint) annotation (Line(points={{38,69},{-20,69},{-20,30},{-59,30}}, color={0,0,127}));
  connect(RV315.nControlModeAutomatic, integerExpression1.y) annotation (Line(points={{38,75},{34.4,75}}, color={255,127,0}));
  connect(PU315.nControlModeAutomatic, integerExpression3.y) annotation (Line(points={{38,35},{34.4,35}}, color={255,127,0}));
  connect(PU215.nControlModeAutomatic, integerExpression4.y) annotation (Line(points={{78,-35},{72.4,-35}}, color={255,127,0}));
  connect(temperature2.port, HeatExchanger1.port_b1) annotation (Line(points={{50,-80},{60,-80},{60,-10},{66,-10}}, color={0,127,255}));
  connect(SV215.fTemperatureExternal,SV215. fThermalPowerExternal) annotation (Line(points={{85,18},{90.5,18},{90.5,18},{95,18}}, color={0,0,127}));
  connect(temperature1.T, selectSetPoint.fOperatingPoint) annotation (Line(points={{117,62},{110,62},{110,76},{140,76},{140,-52},{-66,-52},{-66,8},{-68,8},{-68,10},{-70,10},{-70,18}},
                                                                                                                                           color={0,0,127}));
  connect(temperature1.T, fromKelvin.Kelvin) annotation (Line(points={{117,62},{110,62},{110,84},{114,84},{114,114},{90,114}}, color={0,0,127}));
  connect(fromKelvin.Celsius, RV315.fTemperatureExternal) annotation (Line(points={{67,114},{46,114},{46,102},{44,102},{44,88},{45,88},{45,82}}, color={0,0,127}));
  connect(temperature2.T, fromKelvin1.Kelvin) annotation (Line(points={{43,-70},{38,-70}}, color={0,0,127}));
  connect(fromKelvin1.Celsius, PU315.fTemperatureExternal) annotation (Line(points={{15,-70},{6,-70},{6,46},{45,46},{45,42}}, color={0,0,127}));
  connect(PU215.fTemperatureExternal, fromKelvin.Celsius) annotation (Line(points={{85,-42},{85,-46},{136,-46},{136,114},{67,114}}, color={0,0,127}));
  annotation (Icon(coordinateSystem(preserveAspectRatio=false), graphics={
        Polygon(
          points={{5,-30},{-3,-30},{7,-12},{19,-30},{11,-30},{5,-30}},
          lineColor={0,0,0},
          lineThickness=1,
          fillColor={0,0,0},
          fillPattern=FillPattern.Solid,
          origin={92,-23},
          rotation=360),
        Ellipse(
          extent={{-14,14},{14,-14}},
          lineColor={0,0,0},
          fillColor={215,215,215},
          fillPattern=FillPattern.Solid,
          origin={100,-72},
          rotation=360),
        Polygon(
          points={{7.29,11.677},{-7.29,1.062},{0,-2.123},{-4.861,-11.677},{4.861,-2.123},{-2.43,3.185},{7.29,11.677}},
          lineColor={28,108,200},
          pattern=LinePattern.None,
          fillColor={28,108,200},
          fillPattern=FillPattern.Solid,
          smooth=Smooth.Bezier,
          origin={100,-72},
          rotation=360),
        Ellipse(
          extent={{46,86},{74,58}},
          lineColor={0,0,0},
          fillColor={215,215,215},
          fillPattern=FillPattern.Solid),
        Polygon(
          points={{61.29,83.6773},{46.71,73.0618},{54,69.8767},{49.139,60.323},{58.861,69.8767},{51.57,75.1847},{61.29,83.6773}},
          lineColor={28,108,200},
          pattern=LinePattern.None,
          fillColor={255,0,0},
          fillPattern=FillPattern.Solid,
          smooth=Smooth.Bezier),
        Polygon(
          points={{71.29,83.6773},{56.71,73.0618},{64,69.8767},{59.139,60.323},{68.861,69.8767},{61.57,75.1847},{71.29,83.6773}},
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
          origin={68,23},
          rotation=180)}),                                       Diagram(coordinateSystem(preserveAspectRatio=false)));
end HeatExchanger1System;
