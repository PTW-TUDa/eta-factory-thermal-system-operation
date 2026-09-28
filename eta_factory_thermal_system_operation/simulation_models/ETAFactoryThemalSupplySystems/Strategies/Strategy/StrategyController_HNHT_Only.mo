within ETAFactoryThemalSupplySystems.Strategies.Strategy;
model StrategyController_HNHT_Only
  extends ThermalSystemsControlLib.BaseClasses.Icons.Automation_Icon;
  Methods.ControlHNHT controlHNHT annotation (Placement(transformation(extent={{30,-60},{10,-40}})));
  Interfaces.localSetParametersStrategy_FMUConnector localSetParameters annotation (Placement(transformation(extent={{-40,-10},{-20,10}})));
  Methods.SetTemperatures setTemperatures annotation (Placement(transformation(extent={{0,-10},{20,10}})));
  output ETAFactoryThemalSupplySystems.ThermalNetworks.Interfaces.hnhtControl hnhtControl annotation (Placement(transformation(extent={{-60,-120},{-40,-100}})));
  input ETAFactoryThemalSupplySystems.ThermalNetworks.Interfaces.thermalNetworkState hnhtState annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=0,
        origin={50,-110})));
  input ETAFactoryThemalSupplySystems.ThermalNetworks.Interfaces.ambientState ambientState annotation (Placement(transformation(extent={{-10,100},{10,120}})));
  Modelica.Blocks.Interfaces.RealInput bProductionModeActivated "Connector of Real input signal" annotation (Placement(transformation(extent={{-140,80},{-100,120}})));
  Modelica.Blocks.Interfaces.RealInput bHeatingModeActivated "Connector of Real input signal" annotation (Placement(transformation(extent={{-140,-120},{-100,-80}})));
equation
  connect(localSetParameters.localSetParametersStrategy1,setTemperatures. localSetParameters) annotation (Line(points={{-19,0},{-1,0}},  color={0,0,0}));
  connect(controlHNHT.strategyState,setTemperatures. localState) annotation (Line(points={{20,-39},{20,0.2},{21,0.2}},              color={0,0,0}));
  connect(controlHNHT.ambientState,ambientState)  annotation (Line(points={{9,-50},{-60,-50},{-60,110},{0,110}},         color={0,0,0}));
  connect(controlHNHT.hnhtControl,hnhtControl)  annotation (Line(points={{15,-61},{16,-61},{16,-96},{-50,-96},{-50,-110}},
                                                                                                                      color={0,0,0}));
  connect(controlHNHT.hnhtState,hnhtState)  annotation (Line(points={{25,-61},{26,-61},{26,-96},{50,-96},{50,-110}},
                                                                                                                  color={0,0,0}));
  connect(localSetParameters.bProductionModeActivated, bProductionModeActivated) annotation (Line(points={{-42,6},{-80,6},{-80,100},{-120,100}}, color={0,0,127}));
  connect(localSetParameters.bHeatingModeActivated, bHeatingModeActivated) annotation (Line(points={{-42,-6},{-80,-6},{-80,-100},{-120,-100}}, color={0,0,127}));
  annotation (Icon(coordinateSystem(preserveAspectRatio=false)), Diagram(coordinateSystem(preserveAspectRatio=false)));
end StrategyController_HNHT_Only;
