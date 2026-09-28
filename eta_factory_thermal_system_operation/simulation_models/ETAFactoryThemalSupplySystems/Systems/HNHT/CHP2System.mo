within ETAFactoryThemalSupplySystems.Systems.HNHT;
model CHP2System
  extends ThermalSystemsControlLib.BaseClasses.AutomationBaseClasses.SystemContinuous(systemFlowControl(nComponents=3));
  extends ThermalSystemsControlLib.BaseClasses.FluidBaseClasses.FluidTwoPort;
  extends ThermalSystemsControlLib.BaseClasses.Icons.CHP_Icon;
  ThermalSystemsControlLib.Components.CombinedHeatPower.CHP CHP(
    redeclare package Medium = Medium,
    k=5,
    yMin=0.5,
    redeclare ETAFactoryThemalSupplySystems.Records.CHP2 deviceData(
      P_el_nominal=CHP2System_P_el_nominal,
      P_gas_nominal=CHP2System_P_gas_nominal,
      P_gas_calibration_factor=CHP2System_P_gas_calibration_factor,
      dp_nominal=CHP2System_dp_nominal))                             annotation (Placement(transformation(extent={{60,-8},{80,12}})));
  ThermalSystemsControlLib.Components.Valves.ThreeWayValve RV32x(
    redeclare package Medium = Medium,
    k=5,
    yMin=0.9,
    redeclare ETAFactoryThemalSupplySystems.Records.SV deviceData) annotation (Placement(transformation(extent={{60,-40},{80,-20}})));
  ThermalSystemsControlLib.Components.Pumps.Pump PU32x annotation (Placement(transformation(extent={{60,50},{80,70}})));
  ThermalSystemsControlLib.Components.Valves.TwoWayValve SV32x(redeclare ETAFactoryThemalSupplySystems.Records.RV deviceData) annotation (Placement(transformation(extent={{60,-100},{80,-80}})));
  ThermalSystemsControlLib.Components.HeatMeter.HeatMeter WMZ32x annotation (Placement(transformation(extent={{60,-70},{80,-50}})));
  Modelica.Fluid.Sensors.TemperatureTwoPort temperature(redeclare package Medium = Medium)
                                                        annotation (Placement(transformation(
        extent={{-10,10},{10,-10}},
        rotation=90,
        origin={80,90})));
  Modelica.Blocks.Sources.RealExpression realExpression(y=100)
                                                             annotation (Placement(transformation(extent={{20,80},{40,100}})));
  Modelica.Blocks.Sources.IntegerExpression integerExpression(y=1) annotation (Placement(transformation(extent={{42,-18},{52,-4}})));
  Modelica.Blocks.Sources.IntegerExpression integerExpression1(y=0) annotation (Placement(transformation(extent={{-20,-80},{0,-60}})));
  Modelica.Blocks.Sources.IntegerExpression integerExpression2(y=2) annotation (Placement(transformation(extent={{42,-56},{52,-44}})));
  Modelica.Fluid.Sensors.Temperature temperature1(redeclare package Medium = Medium) annotation (Placement(transformation(extent={{174,-36},{154,-16}})));
  Modelica.Blocks.Sources.RealExpression realExpression1(y=20) annotation (Placement(transformation(extent={{-80,-60},{-60,-40}})));
  Modelica.Blocks.Math.Add add(k2=-1) annotation (Placement(transformation(extent={{-20,-40},{0,-20}})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe2(
    use_PressureLoss=use_PressureLoss,
    length=0.55,
    diameter=0.025,
    n_Bending=1) annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=180,
        origin={110,30})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe1(
    use_PressureLoss=use_PressureLoss,
    length=30,
    diameter=0.018,
    n_Bending=0) annotation (Placement(transformation(
        extent={{10,10},{-10,-10}},
        rotation=180,
        origin={70,30})));
  Modelica.Blocks.Interfaces.RealOutput P_gas "Output signal connector" annotation (Placement(transformation(extent={{100,-20},{120,0}})));
  Modelica.Blocks.Interfaces.RealOutput P_el "Output signal connector" annotation (Placement(transformation(extent={{100,0},{120,20}})));
  Modelica.Blocks.Math.Gain gain(k=1/1000) annotation (Placement(transformation(extent={{86,6},{90,10}})));
  Modelica.Blocks.Math.Gain gain1(k=1/1000) annotation (Placement(transformation(extent={{84,-4},{88,0}})));
  parameter Modelica.Units.SI.Power CHP2System_P_el_nominal=8.5e3 "Nominal electrical power ";
  parameter Modelica.Units.SI.Power CHP2System_P_gas_nominal=30.1e3 "nominal gas consumption";
  parameter Modelica.Units.SI.PressureDifference CHP2System_dp_nominal=5000 "Nominal pressure difference";
  parameter Real CHP2System_P_gas_calibration_factor=1 "calibration factor for gas consumption";
  Modelica.Blocks.Logical.GreaterThreshold greaterThreshold_SV32x(threshold=99) annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=180,
        origin={14,162})));
  parameter Boolean use_PressureLoss=true "= true to consider pressure loss";
  Modelica.Thermal.HeatTransfer.Celsius.FromKelvin fromKelvin annotation (Placement(transformation(extent={{140,-62},{120,-42}})));
  Modelica.Thermal.HeatTransfer.Celsius.FromKelvin fromKelvin1 annotation (Placement(transformation(extent={{88,38},{78,48}})));
equation
  connect(CHP.port_a, RV32x.port_b) annotation (Line(points={{80,-8},{80,-20}}, color={0,127,255}));
  connect(SV32x.port_a, port_a) annotation (Line(points={{80,-100},{100,-100}}, color={0,127,255}));
  connect(RV32x.port_a,WMZ32x. port_b) annotation (Line(points={{80,-40},{80,-50}}, color={0,127,255}));
  connect(WMZ32x.port_a,SV32x. port_b) annotation (Line(points={{80,-70},{80,-80}}, color={0,127,255}));
  connect(temperature.port_b, port_b) annotation (Line(points={{80,100},{100,100}}, color={0,127,255}));
  connect(temperature.port_a,PU32x. port_b) annotation (Line(points={{80,80},{80,80},{80,70}}, color={0,127,255}));
  connect(temperature.T,WMZ32x. fFeedTemperature) annotation (Line(points={{91,90},{96,90},{96,-60},{82,-60}}, color={0,0,127}));
  connect(bAlgorithmPermission,PU32x. bAlgorithmPermission) annotation (Line(points={{-120,50},{20,50},{20,65},{58,65}}, color={255,0,255}));
  connect(CHP.bAlgorithmPermission, PU32x.bAlgorithmPermission) annotation (Line(points={{58,7},{20,7},{20,65},{58,65}}, color={255,0,255}));
  connect(RV32x.bAlgorithmPermission,PU32x. bAlgorithmPermission) annotation (Line(points={{58,-25},{20,-25},{20,65},{58,65}}, color={255,0,255}));
  connect(SV32x.bAlgorithmPermission,PU32x. bAlgorithmPermission) annotation (Line(points={{58,-85},{20,-85},{20,65},{58,65}}, color={255,0,255}));
  connect(systemFlowControl.bSetStatusOn_Components[2],PU32x. bSetStatusOnAutomatic) annotation (Line(points={{-19,70},{58,70},{58,69}}, color={255,0,255}));
  connect(RV32x.bSetStatusOnAutomatic, systemFlowControl.bSetStatusOn_Components[1]) annotation (Line(points={{58,-21},{40,-21},{40,70},{-19,70}}, color={255,0,255}));
  connect(CHP.bSetStatusOnAutomatic, systemFlowControl.bSetStatusOn_Components[3]) annotation (Line(points={{58,11},{40,11},{40,70},{-19,70}}, color={255,0,255}));
  connect(SV32x.bSetStatusOnAutomatic, systemFlowControl.bSetStatusOn_Components[1]) annotation (Line(points={{58,-81},{40,-81},{40,70},{-19,70}}, color={255,0,255}));
  connect(selectSetPoint.fSetPoint, CHP.fSetPointAutomatic) annotation (Line(points={{-59,30},{52,30},{52,3},{58,3}}, color={0,0,127}));
  connect(realExpression.y,PU32x. fSetPointAutomatic) annotation (Line(points={{41,90},{48,90},{48,61},{58,61}}, color={0,0,127}));
  connect(SV32x.fSetPointAutomatic,PU32x. fSetPointAutomatic) annotation (Line(points={{58,-89},{48,-89},{48,61},{58,61}}, color={0,0,127}));
  connect(integerExpression.y, CHP.nControlModeAutomatic) annotation (Line(points={{52.5,-11},{58,-11},{58,-3}},
                                                                                                              color={255,127,0}));
  connect(integerExpression1.y,SV32x. nControlModeAutomatic) annotation (Line(points={{1,-70},{30,-70},{30,-95},{58,-95}}, color={255,127,0}));
  connect(PU32x.nControlModeAutomatic,SV32x. nControlModeAutomatic) annotation (Line(points={{58,55},{30,55},{30,-95},{58,-95}}, color={255,127,0}));
  connect(integerExpression2.y,RV32x. nControlModeAutomatic) annotation (Line(points={{52.5,-50},{54,-50},{54,-36},{56,-36},{56,-35},{58,-35}},
                                                                                                                                             color={255,127,0}));
  connect(temperature1.port,RV32x. port_b) annotation (Line(points={{164,-36},{164,-40},{94,-40},{94,-14},{80,-14},{80,-20}},
                                                                                        color={0,127,255}));
  connect(realExpression1.y, add.u2) annotation (Line(points={{-59,-50},{-40,-50},{-40,-36},{-22,-36}}, color={0,0,127}));
  connect(add.u1, CHP.fSetPointAutomatic) annotation (Line(points={{-22,-24},{-30,-24},{-30,30},{52,30},{52,3},{58,3}}, color={0,0,127}));
  connect(add.y,RV32x. fSetPointAutomatic) annotation (Line(points={{1,-30},{58,-30},{58,-29}}, color={0,0,127}));
  connect(CHP.fOperatingPoint, selectSetPoint.fOperatingPoint) annotation (Line(points={{70,13},{70,20},{0,20},{0,0},{-70,0},{-70,18}}, color={0,0,127}));
  connect(PU32x.bStatusOn, systemFlowControl.bStatusOn_Components[2]) annotation (Line(points={{65,71},{65,100},{-30,100},{-30,81}}, color={255,0,255}));
  connect(CHP.bStatusOn, systemFlowControl.bStatusOn_Components[3]) annotation (Line(points={{65,13},{65,100},{-30,100},{-30,81}}, color={255,0,255}));
  connect(CHP.bStatusOn, bStatusOn) annotation (Line(points={{65,13},{65,100},{-50,100},{-50,110}}, color={255,0,255}));
  connect(WMZ32x.fHeatFlowRate,SV32x. fThermalPowerExternal) annotation (Line(points={{59,-60},{76,-60},{76,-102},{75,-102}}, color={0,0,127}));
  connect(RV32x.fThermalPowerExternal,SV32x. fThermalPowerExternal) annotation (Line(points={{75.2,-42},{76,-42},{76,-102},{75,-102}}, color={0,0,127}));
  connect(PU32x.fThermalPowerExternal,SV32x. fThermalPowerExternal) annotation (Line(points={{75,48},{76,48},{76,-102},{75,-102}},         color={0,0,127}));
  connect(RV32x.port_a1, pipe2.port_b) annotation (Line(points={{80,-30},{100,-30},{100,20}}, color={0,127,255}));
  connect(pipe2.port_a,PU32x. port_b) annotation (Line(points={{100,40},{100,70},{80,70}}, color={0,127,255}));
  connect(SV32x.fTemperatureExternal, SV32x.fThermalPowerExternal) annotation (Line(points={{65,-102},{65,-108},{66,-108},{66,-112},{76,-112},{76,-102},{75,-102}},
                                                                                                                                              color={0,0,127}));
  connect(pipe1.port_a, CHP.port_b) annotation (Line(points={{80,20},{80,12}}, color={0,127,255}));
  connect(pipe1.port_b, PU32x.port_a) annotation (Line(points={{80,40},{80,50}}, color={0,127,255}));
  connect(gain.y, P_el) annotation (Line(points={{90.2,8},{100,8},{100,10},{110,10}}, color={0,0,127}));
  connect(gain.u, CHP.P_el) annotation (Line(points={{85.6,8},{81,8},{81,0}}, color={0,0,127}));
  connect(CHP.P_gas, gain1.u) annotation (Line(points={{81,-2},{83.6,-2}}, color={0,0,127}));
  connect(gain1.y, P_gas) annotation (Line(points={{88.2,-2},{92.5,-2},{92.5,-10},{110,-10}}, color={0,0,127}));
  connect(SV32x.fOperatingPoint, greaterThreshold_SV32x.u) annotation (Line(points={{70,-79},{70,162},{26,162}}, color={0,0,127}));
  connect(greaterThreshold_SV32x.y, systemFlowControl.bStatusOn_Components[1]) annotation (Line(points={{3,162},{-30,162},{-30,81}}, color={255,0,255}));
  connect(temperature1.T, fromKelvin.Kelvin) annotation (Line(points={{157,-26},{148,-26},{148,-44},{150,-44},{150,-52},{142,-52}}, color={0,0,127}));
  connect(fromKelvin.Celsius, RV32x.fTemperatureExternal) annotation (Line(points={{119,-52},{86,-52},{86,-42},{65,-42}}, color={0,0,127}));
  connect(fromKelvin1.Celsius, PU32x.fTemperatureExternal) annotation (Line(points={{77.5,43},{72,43},{72,48},{65,48}}, color={0,0,127}));
  connect(fromKelvin1.Kelvin, temperature.T) annotation (Line(points={{89,43},{89,44},{92,44},{92,68},{91,68},{91,90}}, color={0,0,127}));
  annotation (Icon(coordinateSystem(preserveAspectRatio=false)), Diagram(coordinateSystem(preserveAspectRatio=false)));
end CHP2System;
